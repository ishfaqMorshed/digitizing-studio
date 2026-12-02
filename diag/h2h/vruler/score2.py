#!/usr/bin/env python3
"""score2.py - a corrected copy of the head-to-head ruler (checker tag: vruler). h2h/score.py is NOT changed.

    .venv/bin/python diag/h2h/vruler/score2.py [--only tiger,fqs] [--sides ours,theirs] [--models std,thin,fat]

Reads the same inputs as h2h/score.py (out/h2h/<side>/<case>_stitches.json and .dst, the customer's artwork) and
the scale and shift ALREADY stored in out/h2h/frames/<case>.json, and writes out/h2h/x-vruler/metrics2.json.
The hand-digitized bull is side "hand". Everything is simulation: nothing here has been sewn.

What is different from h2h/score.py (each point is a fault shown on a synthetic plan with known truth, see
diag/h2h/vruler/synth.py and test_new.py):

  1 The artwork is cut into ITS OWN colours (flat areas of the artwork, colours closer than 10 Lab merged), not into
    the thread list of the side being scored. An anti-aliased pixel between two colours goes to one of those two
    colours, never to a third thread that happens to lie between them (the tiger's "grey").
  2 "Drawn" artwork is everything at least 6 Lab from the page colour (opaque artwork) or everything opaque
    (transparent artwork): cream teeth on a white page are drawn. Page-coloured areas enclosed by the design are
    reported on their own (encl_page_*), because the artwork cannot say whether they are thread or cloth.
  3 A thread stands for the artwork colour nearest to the colour it was chosen for (within 25 Lab), and for a
    second one only if that is nearly as near (8 Lab). Two nearly identical threads are one colour; a white thread
    is compared like any other; a colour with no thread at all loses all its edges. The line between two artwork
    colours closer than 12 Lab is shading and is not counted as an edge.
  4 Distances are measured below the grid: stitches are drawn anti-aliased at 32 px per mm with their real
    coordinates (not rounded to 1/16 mm), outlines are traced at sub-pixel positions and the distance to the
    artwork edge is read from a smoothed signed distance (no jump of two steps across the edge).
  5 Thread is drawn 0.30 mm wide with round ends and gaps under 0.20 mm are closed ("std"). The lead's drawing
    (0.125 mm line, gaps under 0.375 mm closed) is kept as "thin", a 0.40 mm thread as "fat": a number that only
    holds for one of the three is a property of the drawing, not of the stitch plan.
  6 Edge accuracy is taken after the best size, position AND constant pull allowance have been fitted to the
    edges themselves (least squares), so a constant allowance or a size step of the stored frame does not count.
  7 Edge smoothness looks at waves up to 2 mm long (local parabola along the outline, one-sided at corners), so a
    0.1 mm saw-tooth is seen; corners and tight curves of the artwork do not count.

Numbers (model "std" has plain names, the others carry _thin / _fat):
  edge_wobble_mm      smoothness: RMS distance of the stitched colour outlines from their own local smooth line
                      (best parabola through 2 mm of outline), averaged along the outline.
                      edge_wobble_p95_mm: 5 % of the outline is rougher than this.
  edge_wobble_art_mm  the same measured against the artwork edge the outline belongs to (wobble of the gap between
                      the two, 2 mm window): free of the artwork's own corners and curves.
  edge_dev_mm         accuracy: robust spread (1.4826 x median absolute deviation) of the signed distance between
                      stitched outline and artwork edge after size, position and constant allowance are fitted.
                      edge_dev_p95_mm: 95 % of the matched outline is within this. edge_fit_*: what was fitted.
  edge_offset_mm / edge_scatter_mm / edge_p95_mm   the lead's three numbers on the STORED frame, without the grid step.
  edge_lost_pct       artwork colour edges with no stitched edge of that colour (rule 3) within 1 mm.
  edge_lost_any_pct   artwork colour edges with no stitched colour edge of ANY colour within 1 mm (lenient).
  edge_extra_pct      stitched colour edges with no artwork edge of any kind within 1 mm.
  bare_pct            drawn artwork (rule 2) without thread. bare_core_pct: only bare patches at least 0.6 mm wide
                      (missing parts, not slivers along edges). bare_mm2.
  encl_page_mm2, encl_page_stitched_pct   page-coloured area enclosed by the design and how much of it is thread.
  spill_pct           thread more than 0.3 mm outside the design's silhouette, % of the drawn area.
  colour_err_art      mean Lab distance to the artwork at viewing distance, threads shown in the artwork colour they
                      stand for (same definition as the lead's). wrong_pct_art: share more than 20 Lab off.
  colour_core         the same inside flat colour areas only (0.5 mm from any artwork edge, covered by thread):
                      colour choice alone, no edges, no bare cloth. wrong_colour_pct: drawn area covered by a thread
                      that does not stand for the colour drawn there (0.3 mm from edges).
  pinholes_per_cm2, specks_per_cm2   bare specks / thread specks of 0.03 to 0.5 mm2.
  production (read with this file's own DST reader, not pyembroidery): stitches, trims, colour_changes,
  short_stitch_pct (< 0.5 mm), short_stitch_plan_pct (the same from the stitch plan in mm, before the file's
  0.1 mm rounding), longest_stitch_mm, tiny_blocks, blocks, trims_per_1000, satin_pct, overbuilt_pct.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from scipy.signal import savgol_coeffs
from skimage import measure

ROOT = Path(__file__).resolve().parents[3]
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
OUT = ROOT / "out" / "h2h"
MINE = OUT / "x-vruler"

PPM0 = 16                # grid of the stored frames
PAD = 4.0
G = 32                   # working grid, px per mm
FABRIC = (221, 221, 221)
MATCH = 1.0
VIEW = 0.35
T_CLASS = 25.0           # a thread can stand for an artwork colour up to this far (Lab) from the colour it was chosen for ...
T_NEAR = 8.0             # ... and for a second artwork colour only if that is nearly as close as the closest one
TWIN = 12.0              # the line between two artwork colours closer than this is shading, not an edge
MERGE = 10.0
PAGE_DE = 6.0
MODELS = {"std": (0.30, 0.20), "thin": (0.125, 0.375), "fat": (0.40, 0.20)}
STEP = 0.05              # mm between outline samples
WIN = 2.0                # mm, smoothness window
OFF = G / (2.0 * PPM0) - 0.5      # plan mm * G + OFF = pixel index (keeps the half-pixel convention of the stored frames)


def image_path(case):
    p = case["image"]
    return Path(p.replace("@ED", str(ED))) if p.startswith("@ED") else ROOT / p


def to_lab(rgb):
    a = np.asarray(rgb, np.float32) / 255.0
    if a.ndim == 1:
        return cv2.cvtColor(a.reshape(1, 1, 3), cv2.COLOR_RGB2LAB)[0, 0]
    if a.ndim == 2:
        return cv2.cvtColor(a.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB)[:, 0]
    return cv2.cvtColor(a, cv2.COLOR_RGB2LAB)


def disk(r_px):
    r = max(1, int(round(r_px)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def bilin(M, x, y):
    """Bilinear sample of map M at pixel coordinates (x, y) (pixel centres at integers)."""
    h, w = M.shape
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    j, i = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - j).astype(np.float32), (y - i).astype(np.float32)
    return (M[i, j] * (1 - fx) * (1 - fy) + M[i, j + 1] * fx * (1 - fy) + M[i + 1, j] * (1 - fx) * fy + M[i + 1, j + 1] * fx * fy).astype(np.float32)


def dist_to(mask_true):
    """Distance in px from every pixel to the nearest True pixel."""
    return cv2.distanceTransform((~mask_true).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)


def sdf(I):
    """Signed distance to the outline of I in px: + outside, - inside; the outline lies between pixel centres."""
    I = I.astype(bool)
    d_out = cv2.distanceTransform((~I).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    d_in = cv2.distanceTransform(I.astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    phi = np.where(I, 0.5 - d_in, d_out - 0.5).astype(np.float32)
    return cv2.GaussianBlur(phi, (0, 0), 1.0)


def trace(V, level, min_len_mm=0.0, step=STEP):
    """Sub-pixel outlines of a soft mask (marching squares), resampled every `step` mm.
    Returns a list of (points in frame mm (n, 2), closed?)."""
    ys, xs = np.nonzero(V >= level)
    if len(xs) == 0:
        return []
    x0, x1, y0, y1 = max(0, xs.min() - 2), min(V.shape[1], xs.max() + 3), max(0, ys.min() - 2), min(V.shape[0], ys.max() + 3)
    out = []
    for c in measure.find_contours(V[y0:y1, x0:x1].astype(np.float32), level):
        p = np.column_stack([c[:, 1] + x0, c[:, 0] + y0])
        closed = bool(np.allclose(p[0], p[-1]))
        seg = np.hypot(*np.diff(p, axis=0).T)
        L = float(seg.sum()) / G
        if L < max(min_len_mm, 2 * step):
            continue
        cum = np.concatenate([[0.0], np.cumsum(seg)]) / G
        n = max(3, int(L / step))
        s = np.arange(n) * (L / n) if closed else np.linspace(0, L, n)
        q = np.column_stack([np.interp(s, cum, p[:, 0]), np.interp(s, cum, p[:, 1])])
        out.append(((q + 0.5) / G, closed, L))
    return out


def _basis(m):
    """Orthonormal polynomials of degree 0, 1, 2 on m equally spaced points."""
    t = np.linspace(-1, 1, m)
    q, _ = np.linalg.qr(np.column_stack([np.ones(m), t, t * t]))
    return q.T


def local_dev(P, closed, step=STEP, win=WIN):
    """Roughness along an outline: for every point, the RMS distance of the outline from the best parabola through
    a win-mm stretch of it, taking the calmest of the three stretches that end at, are centred on or start at the
    point (so a real corner costs nothing: one of the three does not cross it). P: (n, d). None if too short."""
    P = np.asarray(P, np.float64)
    if P.ndim == 1:
        P = P[:, None]
    P = P - P.mean(axis=0)
    n = len(P)
    m = int(round(win / step)) | 1
    if n < m + 2:
        return None
    Qb = _basis(m)
    ext = np.concatenate([P[-(m - 1):], P, P[:m - 1]]) if closed else P
    rss = np.zeros(len(ext) - m + 1)
    for k in range(P.shape[1]):
        y = ext[:, k]
        rss += np.convolve(y * y, np.ones(m), mode="valid")
        for q in Qb:
            rss -= np.convolve(y, q[::-1], mode="valid") ** 2
    rms = np.sqrt(np.maximum(rss, 0.0) / m)              # rms[j]: the stretch ext[j .. j+m-1]
    best = np.full(n, np.inf)
    for lead in (m - 1, m // 2, 0):                      # points before the point inside its stretch
        if closed:
            best = np.minimum(best, rms[np.arange(n) + m - 1 - lead])
        else:
            i = np.arange(lead, n - (m - 1 - lead))
            d = np.full(n, np.inf)
            d[i] = rms[i - lead]
            best = np.minimum(best, d)
    return best


# ------------------------------------------------------------------ the artwork
class Art:
    """The artwork in the scoring frame (same frame as h2h/score.py: stored scale and shift stay valid), cut into its
    own colours."""

    def __init__(self, case, verbose=False):
        im = ImageOps.exif_transpose(Image.open(image_path(case))).convert("RGBA")
        a = np.asarray(im).astype(np.float32)
        self.transparent = not (a[..., 3].min() > 250)
        if self.transparent:
            alpha = a[..., 3] / 255.0
            ink = alpha >= 0.5
            page = np.array(FABRIC, np.float32)
            rgbf = a[..., :3] * alpha[..., None] + page * (1 - alpha[..., None])
        else:
            border = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
            page = np.median(border, axis=0)
            ink = ~(np.abs(a[..., :3] - page).max(axis=2) <= 40)          # the frame's own rule (kept: it fixes the frame)
            alpha = np.ones(a.shape[:2], np.float32)
            rgbf = a[..., :3]
        ys, xs = np.nonzero(ink)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        w_mm, h_mm = case.get("width_mm"), case.get("height_mm")
        mm = min(w_mm / (x1 - x0), h_mm / (y1 - y0)) if (w_mm and h_mm) else (w_mm / (x1 - x0) if w_mm else h_mm / (y1 - y0))
        W0, H0 = int(round((x1 - x0) * mm * PPM0)), int(round((y1 - y0) * mm * PPM0))
        k = G // PPM0
        W, H, pad = W0 * k, H0 * k, int(PAD * PPM0) * k
        self.src_ppm = (x1 - x0) / (W0 / float(PPM0))
        interp = cv2.INTER_AREA if W < (x1 - x0) else cv2.INTER_LINEAR

        def fit(arr, fill):
            small = cv2.resize(arr[y0:y1, x0:x1].astype(np.float32), (W, H), interpolation=interp)
            out = np.empty((H + 2 * pad, W + 2 * pad) + small.shape[2:], np.float32)
            out[:] = fill
            out[pad:pad + H, pad:pad + W] = small
            return out
        self.page = np.array([int(round(v)) for v in page], np.float32)
        self.rgb = np.clip(fit(rgbf, page), 0, 255).astype(np.uint8)
        self.shape = self.rgb.shape[:2]
        self.box_mm = (pad / float(G), pad / float(G), (pad + W) / float(G), (pad + H) / float(G))
        self.lab = to_lab(self.rgb)
        self.page_lab = to_lab(self.page)
        if self.transparent:
            drawn = fit(alpha, 0) >= 0.5
        else:                                           # first guess; flat artwork gets the half-way line in _classes
            soft = to_lab(cv2.GaussianBlur(self.rgb, (0, 0), 0.04 * G))
            dpage = np.linalg.norm(soft - self.page_lab, axis=2)
            drawn = dpage >= PAGE_DE
            # A colour only just off the page colour (6 to 12 Lab) is drawn when clearly drawn artwork encloses it
            # (cream teeth inside a black outline); when it runs out to the page it is page (a backdrop that is a
            # shade off the border colour, the halo of a JPEG).
            strong = dpage >= 2 * PAGE_DE
            n, lab = cv2.connectedComponents((~strong).astype(np.uint8), connectivity=4)
            edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
            self.weak_out = np.isin(lab, edge) & ~strong
            drawn = self._no_dust(drawn & ~self.weak_out, 0.03)
        self.drawn = drawn
        self._classes(verbose)
        drawn = self.drawn
        n, lab = cv2.connectedComponents((~drawn).astype(np.uint8), connectivity=4)
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        outside = np.isin(lab, edge) & ~drawn
        self.encl = ~drawn & ~outside                 # page-coloured (or transparent) area enclosed by the design
        self.foot = ~outside
        self.out_d = dist_to(self.foot)               # px outside the silhouette

    @staticmethod
    def _no_dust(mask, mm2):
        n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        return (st[:, cv2.CC_STAT_AREA] >= mm2 * G * G)[lab] & mask

    def _classes(self, verbose):
        D = self.drawn
        r = max(1, int(math.ceil(G / self.src_ppm)))
        ker = np.ones((2 * r + 1, 2 * r + 1), np.uint8)
        rng = (cv2.dilate(self.lab, ker) - cv2.erode(self.lab, ker)).max(axis=2)
        calm = rng <= 8.0
        flat = calm & (cv2.erode(D.astype(np.uint8), ker) > 0)
        self.flat_share = float(flat.sum()) / max(1, D.sum())
        lab = self.lab
        # shaded or textured artwork; artwork under 5 px per mm is never taken for it (its soft edges are blur, not shading)
        self.picture_like = self.flat_share < 0.30 and self.src_ppm >= 5
        if self.picture_like:                          # shaded / textured artwork: colours of a slightly blurred picture
            lab = to_lab(cv2.GaussianBlur(self.rgb, (0, 0), 0.15 * G))
            flat = D.copy()
        pix = lab[flat]
        rs = np.random.default_rng(3)
        samp = pix[rs.choice(len(pix), min(len(pix), 120000), replace=False)].astype(np.float32)
        cv2.setRNGSeed(12345)
        K0 = int(min(24, max(1, len(np.unique(np.round(samp / 4.0), axis=0)))))
        _, lbl, cen = cv2.kmeans(samp, K0, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.1), 3, cv2.KMEANS_PP_CENTERS)
        cnt = np.bincount(lbl.ravel(), minlength=K0).astype(np.float64)
        cen = [c.astype(np.float64) for c, n in zip(cen, cnt) if n > 0]
        cnt = [n for n in cnt if n > 0]
        while len(cen) > 1:                            # merge colours closer than MERGE (and never keep more than 16)
            C = np.array(cen)
            d = np.linalg.norm(C[:, None] - C[None], axis=2) + np.eye(len(C)) * 1e9
            i, j = np.unravel_index(d.argmin(), d.shape)
            if d[i, j] >= MERGE and len(cen) <= 16:
                break
            cen[i] = (cen[i] * cnt[i] + cen[j] * cnt[j]) / (cnt[i] + cnt[j])
            cnt[i] += cnt[j]
            del cen[j], cnt[j]
        C = np.array(cen, np.float32)
        near = self._nearest(lab, C, flat)
        area = np.bincount(near[flat], minlength=len(C)) / float(G * G)
        keep = area >= 1.0                             # a colour needs 1 mm2 of flat area
        if not keep.any():
            keep[area.argmax()] = True
        C = C[keep]
        near = self._nearest(lab, C, flat)
        C = np.array([np.median(lab[flat & (near == k)], axis=0) if (flat & (near == k)).any() else C[k] for k in range(len(C))], np.float32)
        extra_seed = {}
        if not self.picture_like:
            # Colours that never get a calm patch (thin strokes, low-resolution artwork): drawn pixels far from every
            # colour found so far AND far from every blend of two of them (or of one and the page). They are added one
            # at a time, the most different first, so the soft edge of a new colour is not taken for more colours.
            rgbf = self.rgb.astype(np.float32)
            page_rgb = self.page.astype(np.float32)
            for _ in range(6):
                ref_lab = [c for c in C] + [self.page_lab]
                ref_rgb = [cv2.cvtColor(c.reshape(1, 1, 3), cv2.COLOR_LAB2RGB)[0, 0] * 255.0 for c in C] + [page_rgb]
                cand = D & (np.min([np.linalg.norm(lab - c, axis=2) for c in ref_lab], axis=0) > 15)
                if cand.sum() < 1.0 * G * G:
                    break
                px = rgbf[cand]
                dmin = np.full(len(px), np.inf, np.float32)
                for i in range(len(ref_rgb)):
                    for j in range(i + 1, len(ref_rgb)):
                        ab = (ref_rgb[j] - ref_rgb[i]).astype(np.float32)
                        t = np.clip(((px - ref_rgb[i]) @ ab) / max(float(ab @ ab), 1e-6), 0, 1)
                        dmin = np.minimum(dmin, np.linalg.norm(px - (ref_rgb[i] + t[:, None] * ab), axis=1))
                odd = dmin > 30
                if odd.sum() < 1.0 * G * G:
                    break
                pts = lab[cand][odd].astype(np.float32)
                k2 = int(min(3, len(pts)))
                cv2.setRNGSeed(54321)
                sub = pts[rs.choice(len(pts), min(len(pts), 60000), replace=False)]
                _, l2, c2 = cv2.kmeans(sub, k2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.1), 3, cv2.KMEANS_PP_CENTERS)
                lab_odd = np.argmin([np.linalg.norm(pts - c, axis=1) for c in c2], axis=0)
                size = np.bincount(lab_odd, minlength=k2)
                ys, xs = np.nonzero(cand)
                far, seeds = [], []
                for q, c in enumerate(c2):                # a colour must be a shape at least 0.7 mm wide somewhere, not a fringe
                    seed = np.zeros(self.shape, bool)
                    seed[ys[odd][lab_odd == q], xs[odd][lab_odd == q]] = True
                    solid = cv2.morphologyEx(seed.astype(np.uint8), cv2.MORPH_OPEN, disk(0.35 * G)).sum() >= 1.0 * G * G
                    far.append(float(np.min(np.linalg.norm(np.array(ref_lab) - c, axis=1))) if solid else -1.0)
                    seeds.append(seed)
                q = int(np.argmax(far))
                if far[q] < MERGE:
                    break
                seed = seeds[q]
                extra_seed[len(C)] = seed
                C = np.vstack([C, np.median(pts[lab_odd == q], axis=0)[None].astype(np.float32)])
        K = len(C)
        # every pixel -> one colour; a pixel in a transition goes to the nearest of the colours found NEXT to it.
        # On opaque flat artwork the page is one of those colours, so the outline of the drawn area is the half-way
        # line between colour and page (not the first trace of colour).
        rp = int(round(0.25 * G)) + r
        best = np.full(self.shape, np.inf, np.float32)
        A = np.full(self.shape, -1, np.int16)
        nearflat = np.where(flat, self._nearest(lab, C, flat), -1)
        cand = [(k, C[k], extra_seed.get(k, nearflat == k)) for k in range(K)]
        with_page = (not self.transparent) and (not self.picture_like)
        if with_page:
            cand.append((-1, self.page_lab, calm & ~D))
        for k, col, seed in cand:
            d = np.linalg.norm(lab - col, axis=2)
            if not self.picture_like:
                present = cv2.dilate(seed.astype(np.uint8), disk(rp)) > 0
                d = d + np.where(present, 0.0, 1000.0).astype(np.float32)
            better = d < best
            best[better] = d[better]
            A[better] = k
        if with_page:
            D = self._no_dust((A >= 0) & ~self.weak_out, 0.03)
            self.drawn = D
        A[~D] = -1
        # dust of one colour inside another (under 0.05 mm2) goes to its surroundings
        big = np.zeros(self.shape, bool)
        for k in range(K):
            n, lab_k, st, _ = cv2.connectedComponentsWithStats((A == k).astype(np.uint8), connectivity=8)
            big |= (st[:, cv2.CC_STAT_AREA] >= 0.05 * G * G)[lab_k] & (A == k)
        small = D & ~big
        if small.any() and big.any():
            _, idx = cv2.distanceTransformWithLabels((~big).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_5, labelType=cv2.DIST_LABEL_PIXEL)
            src = A[big]                               # labels run over the zero pixels (big) in scan order, from 1
            A[small] = src[idx[small] - 1]
        self.A, self.K = A, K
        self.class_lab = C
        self.class_rgb = np.clip(cv2.cvtColor(C.reshape(-1, 1, 3), cv2.COLOR_LAB2RGB)[:, 0] * 255, 0, 255).round().astype(int)
        self.class_mm2 = [float((A == k).sum()) / G / G for k in range(K)]
        e = np.zeros(self.shape, bool)                 # every artwork colour edge (also against page / nothing)
        e[:, 1:] |= A[:, 1:] != A[:, :-1]
        e[1:] |= A[1:] != A[:-1]
        self.edge_d = dist_to(e)
        self.core = (self.edge_d >= 0.5 * G) & D       # flat interiors
        self.outline = {}                              # per colour: outline points (mm) every 0.1 mm
        for k in range(K):
            V = cv2.GaussianBlur((A == k).astype(np.float32), (0, 0), 1.0)
            cs = trace(V, 0.5, 0.5, step=0.1)
            pts = np.vstack([c[0] for c in cs]) if cs else np.zeros((0, 2))
            twins = [j for j in range(K) if j != k and np.linalg.norm(C[j] - C[k]) < TWIN]
            if twins and len(pts):                 # not an edge: the line between two shades of one colour
                near = cv2.dilate(np.isin(A, twins).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
                px, py = np.clip(np.round(pts[:, 0] * G - 0.5).astype(int), 0, self.shape[1] - 1), np.clip(np.round(pts[:, 1] * G - 0.5).astype(int), 0, self.shape[0] - 1)
                pts = pts[~near[py, px]]
            self.outline[k] = pts
        self._phi = {}
        if verbose:
            print("   artwork: %s, %.1f px/mm, flat %.0f %%%s, %d colours: %s" % (
                "transparent" if self.transparent else "page %s" % [int(v) for v in self.page], self.src_ppm, 100 * self.flat_share,
                " (picture-like)" if self.picture_like else "", K,
                " ".join("#%02x%02x%02x:%.0fmm2" % (tuple(c) + (m,)) for c, m in zip(self.class_rgb.tolist(), self.class_mm2))), flush=True)

    @staticmethod
    def _nearest(lab, C, mask):
        best = np.full(lab.shape[:2], np.inf, np.float32)
        out = np.zeros(lab.shape[:2], np.int16)
        for k in range(len(C)):
            d = np.linalg.norm(lab - C[k], axis=2)
            b = d < best
            best[b] = d[b]
            out[b] = k
        return out

    def phi(self, k):
        if k not in self._phi:
            self._phi[k] = np.clip(sdf(self.A == k), -96, 96).astype(np.float16)
        return self._phi[k]


# ------------------------------------------------------------------ drawing a stitch plan
_T = {}
SS = 2                   # stitches are drawn at SS x the grid as plain on/off, then averaged down: sub-pixel edges
                         # without the build-up an anti-aliased line gets where many stitches overlap


def thread_px(w_mm):
    """Line thickness (px of the fine grid) whose drawn width is closest to w_mm, and that width."""
    if w_mm not in _T:
        best = None
        for t in range(1, 60):
            img = np.zeros((200, 400), np.uint8)
            cv2.line(img, (40 * 32, 60 * 32 + 9), (360 * 32, 141 * 32 + 5), 255, thickness=t, lineType=cv2.LINE_8, shift=5)
            eff = float((img[:, 100:300] > 0).sum()) / (200.0 / math.cos(math.atan2(81.0, 320.0))) / (G * SS)
            if best is None or abs(eff - w_mm) < abs(best[1] - w_mm):
                best = (t, eff)
        _T[w_mm] = best
    return _T[w_mm]


def to_px(b, scale, shift):
    return (np.asarray(b, np.float64) * scale + shift) * G + OFF


def paint(art, seq, scale, shift, model):
    """Soft maps of what shows: one per group of threads (threads that stand for the same artwork colour are one
    group), plus the index of the top thread and the covered area."""
    w, loft = MODELS[model]
    t, eff = thread_px(w)
    ker = disk(loft / 2.0 * G * SS)
    K = art.K
    page_lab = to_lab(art.page)
    groups, key = [], {}                               # group = hard class (0..K-1), or "page" / "none"
    info = []
    for c in seq:
        acol = c.get("art_rgb", c["rgb"])
        d = np.linalg.norm(art.class_lab - to_lab(np.array(acol, np.float32)), axis=1)
        soft = [int(k) for k in np.nonzero((d <= T_CLASS) & (d <= d.min() + T_NEAR))[0]]
        if soft:
            g = int(d.argmin())
        elif (not art.transparent) and np.linalg.norm(page_lab - to_lab(np.array(acol, np.float32))) <= T_CLASS:
            g = "page"
        else:
            g = "none"
        info.append((g, soft, acol))
    H, W = art.shape
    trans = np.ones((H, W), np.float32)
    V = {}
    soft_of = {}
    top = np.full((H, W), -1, np.int16)
    for i in range(len(seq) - 1, -1, -1):
        c = seq[i]
        fine = np.zeros((H * SS, W * SS), np.uint8)
        polys = [np.round((to_px(b, scale, shift) * SS + (SS - 1) / 2.0) * 32).astype(np.int32).reshape(-1, 1, 2) for b in c["blocks"] if len(b) > 1]
        if not polys:
            continue
        cv2.polylines(fine, polys, False, 255, thickness=t, lineType=cv2.LINE_8, shift=5)
        fine = cv2.morphologyEx(fine, cv2.MORPH_CLOSE, ker)
        layer = cv2.resize(fine, (W, H), interpolation=cv2.INTER_AREA)
        del fine
        a = layer.astype(np.float32) / 255.0
        vis = a * trans
        g, soft, acol = info[i]
        if g not in V:
            V[g] = np.zeros((H, W), np.uint8)
            soft_of[g] = set()
        V[g] = cv2.add(V[g], np.round(vis * 255).astype(np.uint8))
        soft_of[g] |= set(soft)
        top[(layer >= 128) & (top < 0)] = i
        trans *= (1.0 - a)
    cover = trans < 0.5
    return dict(V=V, soft=soft_of, top=top, cover=cover, info=info, thread_mm=eff)


def fit_edges(Q, sampler, c0, rounds=3, hold="size", o_target=0.0):
    """Least squares on outline points Q (frame mm): the shift (tx, ty), size step e about c0 and constant allowance o
    that bring the signed distances sampler(x_px, y_px) closest to one constant. Robust (Huber 0.15 mm).
    One solid convex shape cannot tell a size step from an allowance, and a colour sewn over its neighbour moves
    inner edges one way and outer edges the other, which also looks like a size step. So one of the two is held:
      hold="size"    the size may move about one percent (a prior of 1 % against 0.1 mm of edge noise)
      hold="offset"  the allowance is pulled to o_target (half a thread), the size is free.
    Returns (tx, ty, e, o) and the residuals of the points that still have a partner."""
    par = np.zeros(4)
    r = np.zeros(0)
    for it in range(rounds + 1):
        Qm = Q + par[:2] + par[2] * (Q - c0)
        qx, qy = Qm[:, 0] * G - 0.5, Qm[:, 1] * G - 0.5
        s = sampler(qx, qy)
        nx, ny = (sampler(qx + 2, qy) - sampler(qx - 2, qy)) / (4.0 / G), (sampler(qx, qy + 2) - sampler(qx, qy - 2)) / (4.0 / G)
        nn = np.hypot(nx, ny)
        use = np.isfinite(s) & np.isfinite(nn) & (nn > 0.2) & (np.abs(s) <= MATCH + 0.3)
        r = (s - par[3])[use].astype(np.float64)
        if it == rounds or use.sum() < 30:
            break
        nx, ny = (nx / np.maximum(nn, 1e-6))[use], (ny / np.maximum(nn, 1e-6))[use]
        J = np.column_stack([nx, ny, nx * (Qm[use, 0] - c0[0]) + ny * (Qm[use, 1] - c0[1]), -np.ones(len(r))])
        wgt = 1.0 / np.maximum(1.0, np.abs(r) / 0.15)
        N = (J * wgt[:, None]).T @ J
        if hold == "size":
            reg, tgt = np.diag([1e-9, 1e-9, (0.1 / 0.01) ** 2 * wgt.sum(), 1e-9]), np.array([0, 0, par[2], 0])
        else:
            reg, tgt = np.diag([1e-9, 1e-9, 1e-9, 0.05 * wgt.sum()]), np.array([0, 0, 0, par[3] - o_target])
        par = par + np.linalg.solve(N + reg, -(J * wgt[:, None]).T @ r - reg @ tgt)
    return par, r


# ------------------------------------------------------------------ one plan against the artwork
def measure_plan(art, seq, scale, shift, model, refine_only=False):
    P = paint(art, seq, scale, shift, model)
    V, cover, top = P["V"], P["cover"], P["top"]
    H, W = art.shape
    m = {}
    px2 = 1.0 / (G * G)
    # ---- outlines of what shows, per thread group
    pts, grp, cid, closed_of, lens = [], [], [], [], []
    specks = 0
    for g, Vg in V.items():
        for q, closed, L in trace(Vg, 127.5):
            if closed and L < 3.0:
                x, y = q[:, 0], q[:, 1]
                if 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) < 0.5:
                    specks += 1                         # an island (or hole) under 0.5 mm2: counted, not measured
                    continue
            cid.append(np.full(len(q), len(lens)))
            pts.append(q)
            grp.append(g)
            closed_of.append(closed)
            lens.append(len(q))
    if not pts:
        return dict(error="nothing visible"), None
    Pm = np.vstack(pts)                                 # frame mm
    cidv = np.concatenate(cid)
    gidx = np.concatenate([np.full(n, j) for j, n in enumerate(lens)])
    xpx, ypx = Pm[:, 0] * G - 0.5, Pm[:, 1] * G - 0.5

    def signed(xp, yp):
        """Signed distance (mm) to the artwork edge of the colour the outline's threads stand for; + = outside."""
        s = np.full(len(xp), np.nan, np.float32)
        for j, g in enumerate(grp):
            sel = gidx == j
            for k in sorted(P["soft"].get(g, ())):
                v = bilin(art.phi(k), xp[sel], yp[sel]) / G
                cur = s[sel]
                use = np.isnan(cur) | (np.abs(v) < np.abs(cur))
                cur[use] = v[use]
                s[sel] = cur
        return s

    s0 = signed(xpx, ypx)
    ok = np.isfinite(s0) & (np.abs(s0) <= MATCH)
    # ---- accuracy on the stored frame (the lead's three numbers without the grid step)
    if ok.sum() >= 50:
        med = float(np.median(s0[ok]))
        dev = np.abs(s0[ok] - med)
        m.update(edge_offset_mm=round(med, 3), edge_scatter_mm=round(1.4826 * float(np.median(dev)), 3), edge_p95_mm=round(float(np.percentile(dev, 95)), 3))
        # ---- accuracy after size, position and constant allowance are fitted to the edges (least squares, robust)
        idx = np.nonzero(ok)[0]
        gsel = gidx[idx]

        def sampler(qx, qy):
            s = np.full(len(idx), np.nan, np.float32)
            for j, g in enumerate(grp):
                sel = gsel == j
                if not sel.any():
                    continue
                for k in sorted(P["soft"].get(g, ())):
                    v = bilin(art.phi(k), qx[sel], qy[sel]) / G
                    cur = s[sel]
                    use = np.isnan(cur) | (np.abs(v) < np.abs(cur))
                    cur[use] = v[use]
                    s[sel] = cur
            return s
        par, res = fit_edges(Pm[idx], sampler, np.array([W, H]) / (2.0 * G))
        medr = float(np.median(res))
        m.update(edge_fit_dx_mm=round(float(par[0]), 3), edge_fit_dy_mm=round(float(par[1]), 3), edge_fit_scale_pct=round(100 * float(par[2]), 3),
                 edge_fit_offset_mm=round(float(par[3] + medr), 3),
                 edge_dev_mm=round(1.4826 * float(np.median(np.abs(res - medr))), 3), edge_dev_p95_mm=round(float(np.percentile(np.abs(res - medr), 95)), 3),
                 edge_dev_rms_mm=round(float(np.sqrt(np.mean(np.clip(res - medr, -MATCH, MATCH) ** 2))), 3))
        if refine_only:
            return m, par
    elif refine_only:
        return m, None
    # ---- smoothness
    dev_a, dev_b = [], []
    start = 0
    for j, n in enumerate(lens):
        q = Pm[start:start + n]
        d = local_dev(q, closed_of[j])
        if d is not None:
            dev_a.append(d[np.isfinite(d)])
        sj, okj = s0[start:start + n], ok[start:start + n]
        if okj.all() and n > 45:
            d = local_dev(sj, closed_of[j])
            if d is not None:
                dev_b.append(d[np.isfinite(d)])
        else:                                           # runs of matched outline
            edges_ = np.flatnonzero(np.diff(np.concatenate([[0], okj.astype(np.int8), [0]])))
            for a_, b_ in zip(edges_[::2], edges_[1::2]):
                if b_ - a_ > 45:
                    d = local_dev(sj[a_:b_], False)
                    if d is not None:
                        dev_b.append(d[np.isfinite(d)])
        start += n
    if dev_a:
        d = np.concatenate(dev_a)
        m.update(edge_wobble_mm=round(float(d.mean()), 4), edge_wobble_p95_mm=round(float(np.percentile(d, 95)), 3), outline_m=round(len(d) * STEP / 1000.0, 2))
    if dev_b:
        d = np.concatenate(dev_b)
        m.update(edge_wobble_art_mm=round(float(d.mean()), 4), edge_wobble_art_p95_mm=round(float(np.percentile(d, 95)), 3))
    # ---- edges lost / extra
    far = bilin(art.edge_d, xpx, ypx) / G > MATCH
    m["edge_extra_pct"] = round(100 * float(far.mean()), 2)
    lab_top = np.full((H, W), -1, np.int16)             # thread group on top, as a number
    gnum = {g: i for i, g in enumerate(V)}
    gi = np.array([gnum[P["info"][i][0]] if P["info"][i][0] in gnum else -1 for i in range(len(seq))], np.int16)
    lab_top[top >= 0] = gi[top[top >= 0]]
    e = np.zeros((H, W), bool)
    e[:, 1:] |= lab_top[:, 1:] != lab_top[:, :-1]
    e[1:] |= lab_top[1:] != lab_top[:-1]
    d_any = dist_to(e) if e.any() else np.full((H, W), 1e6, np.float32)
    lost = lost_any = total = 0
    per = {}
    for k in range(art.K):
        C = art.outline[k]
        if len(C) == 0:
            continue
        cx, cy = np.clip(np.round(C[:, 0] * G - 0.5).astype(int), 0, W - 1), np.clip(np.round(C[:, 1] * G - 0.5).astype(int), 0, H - 1)
        Ms = np.zeros((H, W), np.uint8)
        for g, Vg in V.items():
            if k in P["soft"].get(g, ()):
                Ms = cv2.add(Ms, Vg)
        Mb = Ms >= 128
        if Mb.any():
            b = Mb & ~(cv2.erode(Mb.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
            lk = dist_to(b)[cy, cx] / G > MATCH
        else:
            lk = np.ones(len(C), bool)
        la = d_any[cy, cx] / G > MATCH
        lost += int(lk.sum())
        lost_any += int(la.sum())
        total += len(C)
        per["#%02x%02x%02x" % tuple(art.class_rgb[k])] = [round(len(C) * 0.1, 1), round(100 * float(lk.mean()), 1)]
    m.update(edge_lost_pct=round(100.0 * lost / max(1, total), 2), edge_lost_any_pct=round(100.0 * lost_any / max(1, total), 2),
             art_edge_mm=round(total * 0.1, 1), lost_by_colour=per)
    # ---- bare, spill, enclosed page colour
    D = art.drawn
    nD = float(D.sum())
    bare = D & ~cover
    core = cv2.morphologyEx(bare.astype(np.uint8), cv2.MORPH_OPEN, disk(0.3 * G)) > 0
    m.update(bare_pct=round(100 * bare.sum() / nD, 2), bare_core_pct=round(100 * core.sum() / nD, 2), bare_mm2=round(float(bare.sum()) * px2, 1),
             bare_core_mm2=round(float(core.sum()) * px2, 1), drawn_mm2=round(nD * px2, 1),
             spill_pct=round(100 * float((cover & (art.out_d > 0.3 * G)).sum()) / nD, 2))
    if art.encl.sum() * px2 >= 1.0:
        m.update(encl_page_mm2=round(float(art.encl.sum()) * px2, 1), encl_page_stitched_pct=round(100 * float((art.encl & cover).sum()) / float(art.encl.sum()), 1))
    # ---- colour
    sim = np.empty((H, W, 3), np.uint8)
    sim[:] = art.page.astype(np.uint8)
    th = np.array([P["info"][i][2] for i in range(len(seq))], np.uint8)
    sim[top >= 0] = th[top[top >= 0]]
    s = VIEW * G
    dE = np.linalg.norm(to_lab(cv2.GaussianBlur(art.rgb, (0, 0), s)) - to_lab(cv2.GaussianBlur(sim, (0, 0), s)), axis=2)
    region = art.foot | cover
    m.update(colour_err_art=round(float(dE[region].mean()), 2), wrong_pct_art=round(100 * float((dE[region] > 20).mean()), 2))
    cc = art.core & (top >= 0)
    if cc.any():
        d1 = np.linalg.norm(art.lab[cc] - to_lab(th)[top[cc]], axis=1)
        m.update(colour_core=round(float(d1.mean()), 2), colour_core_mm2=round(float(cc.sum()) * px2, 1))
    inner = D & (art.edge_d >= 0.3 * G) & (top >= 0)
    if inner.any():
        okc = np.zeros(inner.sum(), bool)
        tt, aa = top[inner], art.A[inner]
        for i in np.unique(tt):
            sel = tt == i
            okc[sel] = np.isin(aa[sel], list(P["info"][i][1]))
        m["wrong_colour_pct"] = round(100 * float((~okc).sum()) / float((D & (art.edge_d >= 0.3 * G)).sum()), 2)
    # ---- specks
    n, lab, st, _ = cv2.connectedComponentsWithStats((~cover).astype(np.uint8), connectivity=4)
    a = st[1:, cv2.CC_STAT_AREA] * px2
    cov_cm2 = max(1e-6, float(cover.sum()) * px2 / 100.0)
    m.update(pinholes_per_cm2=round(float(((a >= 0.03) & (a < 0.5)).sum()) / cov_cm2, 2), specks_per_cm2=round(specks / cov_cm2, 2),
             thread_mm=round(P["thread_mm"], 3), threads_as=["%s->%s" % ("#%02x%02x%02x" % tuple(int(v) for v in c[2]), c[0] if isinstance(c[0], str) else "#%02x%02x%02x" % tuple(art.class_rgb[c[0]])) for c in P["info"]])
    return m, None


# ------------------------------------------------------------------ production numbers (own DST reader)
def read_dst(path):
    """Tajima DST: 512 byte header, then 3-byte records. Returns [(x, y, kind)] in 0.1 mm, kind in stitch/jump/colour."""
    data = Path(path).read_bytes()[512:]
    bit = lambda b, p: (b >> p) & 1
    x = y = 0
    out = []
    for i in range(0, len(data) - 2, 3):
        b0, b1, b2 = data[i], data[i + 1], data[i + 2]
        if b2 & 0xF3 == 0xF3:
            break
        dx = 81 * (bit(b2, 2) - bit(b2, 3)) + 27 * (bit(b1, 2) - bit(b1, 3)) + 9 * (bit(b0, 2) - bit(b0, 3)) + 3 * (bit(b1, 0) - bit(b1, 1)) + (bit(b0, 0) - bit(b0, 1))
        dy = 81 * (bit(b2, 5) - bit(b2, 4)) + 27 * (bit(b1, 5) - bit(b1, 4)) + 9 * (bit(b0, 5) - bit(b0, 4)) + 3 * (bit(b1, 7) - bit(b1, 6)) + (bit(b0, 7) - bit(b0, 6))
        x, y = x + dx, y - dy
        out.append((x, y, "colour" if b2 & 0xC3 == 0xC3 else "jump" if b2 & 0x83 == 0x83 else "stitch"))
    return out


def production(dst, seq):
    rec = read_dst(dst)
    stitches = sum(1 for r in rec if r[2] == "stitch")
    colour_changes = sum(1 for r in rec if r[2] == "colour")
    trims = trims_all = 0
    steps, prev, run, sewn, cut = [], None, 0, False, True
    jumps_mm, jump_from = [], None
    for x, y, kind in rec:
        if kind == "stitch":
            if prev is not None:
                steps.append(math.hypot(x - prev[0], y - prev[1]) / 10.0)
            elif jump_from is not None and not cut:
                jumps_mm.append(math.hypot(x - jump_from[0], y - jump_from[1]) / 10.0)     # thread carried, not cut
            prev, run, sewn, cut, jump_from = (x, y), 0, True, False, None
        elif kind == "jump":
            if prev is not None:
                jump_from = prev
            prev = None
            run += 1
            if run == 3 and not cut:                   # three jumps in a row = the machine cuts the thread
                trims += 1
                cut = True
        else:
            if not cut:
                trims_all += 1                         # a colour change cuts too, when no trim came first
            prev, run, cut, jump_from = None, 0, True, None
    steps = np.array(steps) if steps else np.array([0.0])
    psteps, sizes, n_sat, n_all = [], [], 0, 0
    for c in seq:
        for b in c["blocks"]:
            a = np.asarray(b, np.float64)
            sizes.append(len(a))
            if len(a) < 2:
                continue
            v = np.diff(a, axis=0)
            L = np.hypot(v[:, 0], v[:, 1])
            psteps.append(L)
            n_all += len(L)
            if len(L) >= 5:                            # satin: zig-zag, five or more stitches each turning back on the last
                cosang = (v[:-1] * v[1:]).sum(axis=1) / np.maximum(L[:-1] * L[1:], 1e-9)
                turn = (cosang < -0.80) & (L[:-1] >= 0.8) & (L[1:] >= 0.8)
                k = 0
                for f in list(turn) + [False]:
                    if f:
                        k += 1
                    else:
                        if k >= 4:
                            n_sat += k + 1
                        k = 0
    psteps = np.concatenate(psteps) if psteps else np.array([0.0])
    return dict(stitches=stitches, trims=trims, thread_cuts=trims + trims_all, colour_changes=colour_changes,
                short_stitch_pct=round(100 * float((steps < 0.5).mean()), 2), short_stitch_plan_pct=round(100 * float((psteps < 0.5).mean()), 2),
                short_under_03_pct=round(100 * float((steps < 0.3).mean()), 2),
                longest_stitch_mm=round(float(steps.max()), 1), carried_jumps=len(jumps_mm), carried_jump_max_mm=round(max(jumps_mm), 1) if jumps_mm else 0.0,
                blocks=len(sizes), tiny_blocks=int(sum(1 for v in sizes if v <= 12)), trims_per_1000=round(1000.0 * trims / max(1, stitches), 1),
                satin_pct=round(100.0 * n_sat / max(1, n_all), 1), threads=len({tuple(c["rgb"]) for c in seq}))


def overbuilt(art, seq, scale, shift):
    """Share of 1 mm cells of the drawn design that carry more than 16 mm of thread per mm2."""
    H, W = art.shape
    hh, ww = int(math.ceil(H / G)), int(math.ceil(W / G))
    thread = np.zeros((hh, ww))
    for c in seq:
        for b in c["blocks"]:
            a = np.asarray(b, np.float64) * scale + shift + 0.5 / PPM0
            if len(a) < 2:
                continue
            seg = np.diff(a, axis=0)
            L = np.hypot(seg[:, 0], seg[:, 1])
            n = np.maximum(1, np.ceil(L / 0.2).astype(int))
            for i in np.nonzero(L > 0)[0]:
                t = (np.arange(n[i]) + 0.5) / n[i]
                px, py = a[i, 0] + seg[i, 0] * t, a[i, 1] + seg[i, 1] * t
                np.add.at(thread, (np.clip(py.astype(int), 0, hh - 1), np.clip(px.astype(int), 0, ww - 1)), L[i] / n[i])
    inside = cv2.resize(art.drawn.astype(np.float32), (ww, hh), interpolation=cv2.INTER_AREA) > 0.5
    t = thread[inside]
    return dict(overbuilt_pct=round(100 * float((t > 16).mean()), 2), thread_mm_per_mm2_median=round(float(np.median(t)), 1)) if t.size else {}


# ------------------------------------------------------------------ registration (only for plans without a stored frame)
def register(art, seq):
    """Size and position of a plan over the artwork, for plans without a stored frame (the synthetic tests).
    Coarse: the plan's outline is slid over the artwork's outline at every size from 95 to 105 % (correlation of
    the two edge pictures over the whole frame - a missing part or a moved bounding box does not mislead it).
    Fine: least squares between the plan's silhouette and the artwork's, half a thread of allowance expected."""
    g = 8
    H, W = art.shape[0] * g // G, art.shape[1] * g // G

    def edge_pic(a):
        a = cv2.GaussianBlur(a, (0, 0), 1.0)
        return cv2.GaussianBlur(np.hypot(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1)), (0, 0), 1.5)
    tgt = edge_pic(cv2.resize(art.drawn.astype(np.float32), (W, H), interpolation=cv2.INTER_AREA))
    pts = np.vstack([np.asarray(b, np.float64) for c in seq for b in c["blocks"] if len(b) > 1])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    best = None
    for scale in np.arange(0.95, 1.0501, 0.005):
        size = (hi - lo) * scale
        h2, w2 = int(size[1] * g) + 2 * g, int(size[0] * g) + 2 * g
        cov = np.zeros((h2, w2), np.uint8)
        for c in seq:
            polys = [np.round(((np.asarray(b, np.float64) - lo) * scale + 1.0) * g * 16).astype(np.int32).reshape(-1, 1, 2) for b in c["blocks"] if len(b) > 1]
            cv2.polylines(cov, polys, False, 255, thickness=2, lineType=cv2.LINE_AA, shift=4)
        cov = edge_pic(cv2.morphologyEx(cov, cv2.MORPH_CLOSE, disk(0.25 * g)).astype(np.float32) / 255.0)
        FH, FW = cv2.getOptimalDFTSize(H + h2), cv2.getOptimalDFTSize(W + w2)
        corr = np.fft.irfft2(np.fft.rfft2(tgt, (FH, FW)) * np.conj(np.fft.rfft2(cov, (FH, FW))), (FH, FW))
        iy, ix = np.unravel_index(corr.argmax(), corr.shape)
        val = corr[iy, ix] / math.sqrt(float((tgt ** 2).sum()) * float((cov ** 2).sum()))
        if iy > FH // 2:
            iy -= FH
        if ix > FW // 2:
            ix -= FW
        if best is None or val > best[0] + 1e-6:
            # cov pixel -> plan mm: p = lo + (px / g - 1) / scale ; frame px = cov px + (ix, iy) ; frame mm = (px + 0.5) / g
            best = (float(val), float(scale), np.array([ix, iy]) / g + 1.0 - lo * scale + 0.5 / g - 0.5 / PPM0)
    val, scale, shift = best
    c0f = np.array([art.shape[1], art.shape[0]]) / (2.0 * G)
    if not hasattr(art, "phi_foot"):
        art.phi_foot = sdf(art.drawn)
    half = thread_px(MODELS["std"][0])[1] / 2.0
    for rnd in range(3):
        cov = paint(art, seq, scale, shift, "std")["cover"]
        cs = trace(cv2.GaussianBlur(cov.astype(np.float32), (0, 0), 1.0), 0.5, 3.0)
        if not cs:
            break
        Q = np.vstack([c[0] for c in cs])
        Q = Q[np.abs(bilin(art.phi_foot, Q[:, 0] * G - 0.5, Q[:, 1] * G - 0.5) / G) <= MATCH + 1.0]
        if len(Q) < 50:
            break
        par, _ = fit_edges(Q, lambda x, y: bilin(art.phi_foot, x, y) / G, c0f, hold="offset", o_target=half)
        c0 = c0f - 0.5 / PPM0
        shift = shift + par[:2] + par[2] * (shift - c0)          # frame point q = p*scale + shift ; moved q' = q + t + e (q - c0)
        scale = scale * (1 + par[2])
    return float(scale), shift, val


# ------------------------------------------------------------------ driver
def score_side(art, case, side_dir, frame, models, verbose=True):
    f = side_dir / (case["name"] + "_stitches.json")
    if not f.exists():
        return dict(error="not run")
    seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
    if frame:
        scale, shift = float(frame["scale"]), np.array(frame["shift"], np.float64)
        out = dict(fit_scale=round(scale, 4), frame="stored")
    else:
        scale, shift, iou = register(art, seq)
        out = dict(fit_scale=round(scale, 4), frame="own", overlap_iou=round(iou, 3))
    for mdl in models:
        t0 = time.time()
        m, _ = measure_plan(art, seq, scale, shift, mdl)
        for k, v in m.items():
            out[k if mdl == "std" else k + "_" + mdl] = v
        if verbose:
            print("      %-5s %.1fs  wobble=%s dev=%s lost=%s bare=%s col=%s" % (mdl, time.time() - t0, m.get("edge_wobble_mm"), m.get("edge_dev_mm"), m.get("edge_lost_pct"), m.get("bare_pct"), m.get("colour_err_art")), flush=True)
    dst = side_dir / (case["name"] + ".dst")
    if dst.exists():
        out.update(production(dst, seq))
    out.update(overbuilt(art, seq, scale, shift))
    meta = side_dir / (case["name"] + "_meta.json")
    if meta.exists():
        out["seconds"] = json.loads(meta.read_text()).get("seconds")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--sides", default="ours,theirs,hand")
    ap.add_argument("--models", default="std,thin,fat")
    ap.add_argument("--out", default=str(MINE / "metrics2.json"))
    a = ap.parse_args()
    MINE.mkdir(parents=True, exist_ok=True)
    want = {x for x in a.only.split(",") if x}
    mfile = Path(a.out)
    results = json.loads(mfile.read_text()) if mfile.exists() else {}
    for case in json.loads((ROOT / "h2h" / "cases.json").read_text()):
        if want and case["name"] not in want:
            continue
        ff = OUT / "frames" / (case["name"] + ".json")
        frames = json.loads(ff.read_text()).get("sides", {}) if ff.exists() else {}
        t0 = time.time()
        art = None
        for side in a.sides.split(","):
            if case.get("only") and case["only"] != side:
                continue
            if not (OUT / side / (case["name"] + "_stitches.json")).exists() or side not in frames:
                continue
            if art is None:
                print("%s" % case["name"], flush=True)
                art = Art(case, verbose=True)
            print("   %s" % side, flush=True)
            try:
                m = score_side(art, case, OUT / side, frames[side], a.models.split(","))
            except BaseException as e:
                import traceback
                traceback.print_exc()
                m = dict(error="scoring failed: %s: %s" % (type(e).__name__, e))
            m["art_colours"] = ["#%02x%02x%02x" % tuple(c) for c in art.class_rgb.tolist()]
            results.setdefault(case["name"], {})[side] = m
            mfile.write_text(json.dumps(results, indent=1))
        if art is not None:
            print("   %.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
